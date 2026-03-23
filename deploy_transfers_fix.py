import os

# Define paths and content
files_to_create = {
    'models/CompanyTransfer.js': r"""const mongoose = require('mongoose');

const CompanyTransferSchema = new mongoose.Schema({
    userId: { type: String, required: true, index: true },
    userModel: { type: String, required: true }, // 'BranchManager' or 'FieldVisitor'
    userRole: { type: String, required: true }, // 'manager' or 'field_visitor'
    amount: { type: Number, required: true },
    depositorName: { type: String },
    depositorNic: { type: String },
    receiptUrl: { type: String }, // Can be base64 string or path
    status: {
        type: String,
        enum: ['pending', 'approved', 'declined', 'accepted'],
        default: 'pending',
        index: true
    },
    approvedAmount: { type: Number },
    approvedBy: { type: String },
    approvedAt: { type: Date },
    note: { type: String }
}, {
    timestamps: true,
    collection: 'companytransfers',
    strict: false // Allow extra fields without crashing/hanging
});

module.exports = mongoose.model('CompanyTransfer', CompanyTransferSchema);
""",
    'models/WalletRequest.js': r"""const mongoose = require('mongoose');

const WalletRequestSchema = new mongoose.Schema({
    fvId: { type: mongoose.Schema.Types.ObjectId, ref: 'FieldVisitor', required: true, index: true },
    managerId: { type: mongoose.Schema.Types.ObjectId, ref: 'BranchManager', index: true },
    amount: { type: Number, required: true },
    requestedDate: { type: Date, default: Date.now },
    status: {
        type: String,
        enum: ['pending', 'approved', 'declined'],
        default: 'pending',
        index: true
    },
    fvNote: { type: String },
    managerNote: { type: String },
    isProcessed: { type: Boolean, default: false }
}, {
    timestamps: true,
    collection: 'walletrequests'
});

module.exports = mongoose.model('WalletRequest', WalletRequestSchema);
""",
    'models/WalletTransaction.js': r"""const mongoose = require('mongoose');

const WalletTransactionSchema = new mongoose.Schema({
    userId: { type: String, required: true, index: true },
    userModel: { type: String, required: true }, // 'BranchManager' or 'FieldVisitor'
    type: { type: String, enum: ['input', 'output', 'transfer', 'salary'], required: true },
    amount: { type: Number, required: true },
    balanceAfter: { type: Number, required: true },
    reference: { type: String }, // e.g. "Transfer Approved: ID-123"
    date: { type: Date, default: Date.now }
}, {
    timestamps: true,
    collection: 'wallettransactions'
});

module.exports = mongoose.model('WalletTransaction', WalletTransactionSchema);
""",
    'controllers/companyTransferController.js': r"""const CompanyTransfer = require('../models/CompanyTransfer');
const BranchManager = require('../models/BranchManager');
const FieldVisitor = require('../models/FieldVisitor');
const WalletTransaction = require('../models/WalletTransaction');
const WalletRequest = require('../models/WalletRequest');
const multer = require('multer');
const path = require('path');
const fs = require('fs');

// Configure Multer
const storage = multer.diskStorage({
    destination: (req, file, cb) => cb(null, 'public/uploads/receipts/'),
    filename: (req, file, cb) => cb(null, `${Date.now()}-${file.originalname}`)
});
exports.upload = multer({ storage });

const log = (msg) => {
    console.log(`[CTRL] ${msg}`);
};

// Submitted a New Transfer 
exports.submitTransfer = async (req, res) => {
    try {
        const { amount, depositorName, depositorNic, note } = req.body;
        const receiptUrl = req.file ? `/uploads/receipts/${req.file.filename}` : req.body.receiptUrl;

        const transfer = await CompanyTransfer.create({
            userId: req.user._id,
            userModel: req.user.userRole === 'manager' ? 'BranchManager' : 'FieldVisitor',
            userRole: req.user.role,
            amount,
            depositorName,
            depositorNic,
            receiptUrl,
            note,
            status: 'pending'
        });

        await WalletRequest.create({
            fvId: req.user._id,
            amount,
            fvNote: note,
            status: 'pending',
            isProcessed: false
        });

        res.status(201).json(transfer);
    } catch (err) {
        res.status(400).json({ message: err.message });
    }
};

exports.getPendingTransfers = async (req, res) => {
    try {
        const pendingTransfers = await CompanyTransfer.find({ status: 'pending' })
            .select('-receiptUrl')
            .sort({ createdAt: -1 })
            .lean();

        res.json(pendingTransfers);
    } catch (err) {
        log(`CRITICAL ERROR in getPendingTransfers: ${err.message}`);
        console.error('getPendingTransfers Error:', err);
        res.status(500).json({ message: 'Server error' });
    }
};

exports.getAllTransfers = async (req, res) => {
    try {
        const transfers = await CompanyTransfer.find()
            .select('-receiptUrl')
            .sort({ createdAt: -1 })
            .lean();
        res.json(transfers);
    } catch (err) {
        res.status(500).json({ message: 'Server error' });
    }
};

exports.getTransferById = async (req, res) => {
    const { id } = req.params;
    try {
        let transfer = await CompanyTransfer.findById(id).lean();
        if (!transfer) {
            transfer = await CompanyTransfer.collection.findOne({ _id: id });
        }
        res.json({ success: true, data: transfer });
    } catch (err) {
        res.status(500).json({ message: 'Server error' });
    }
};

exports.getTransferReceipt = async (req, res) => {
    const { id } = req.params;
    try {
        let transfer = await CompanyTransfer.findById(id).select('receiptUrl').lean();
        if (!transfer) return res.status(404).send('Receipt not found');

        const rUrl = transfer.receiptUrl;
        if (rUrl.startsWith('/9j/') || rUrl.startsWith('iVBORw') || rUrl.length > 100) {
            const base64Data = rUrl.includes(',') ? rUrl.split(',')[1] : rUrl;
            const img = Buffer.from(base64Data, 'base64');
            res.writeHead(200, { 'Content-Type': 'image/jpeg', 'Content-Length': img.length });
            res.end(img);
        } else {
            res.redirect(rUrl);
        }
    } catch (err) {
        res.status(500).send('Server error');
    }
};

exports.approveTransfer = async (req, res) => {
    const { id } = req.params;
    try {
        const { approvedAmount, note } = req.body;
        let transfer = await CompanyTransfer.findById(id).select('-receiptUrl');
        if (!transfer) return res.status(404).json({ message: 'Transfer not found' });
        
        const amountToCredit = parseFloat(approvedAmount || transfer.amount);
        const UserMod = transfer.userModel === 'BranchManager' ? BranchManager : FieldVisitor;
        let user = await UserMod.findById(transfer.userId);
        
        if (!user) throw new Error('User not found');

        await UserMod.collection.updateOne({ _id: user._id }, { $inc: { walletBalance: -amountToCredit } });
        await WalletTransaction.create({
            userId: user._id,
            userModel: transfer.userModel,
            type: 'transfer',
            amount: amountToCredit,
            balanceAfter: (user.walletBalance || 0) - amountToCredit,
            reference: `Company Transfer Approved: ${transfer._id}`
        });

        await CompanyTransfer.collection.updateOne({ _id: transfer._id }, {
            $set: { status: 'approved', approvedAmount: amountToCredit, approvedBy: req.user.email, approvedAt: new Date(), note: note }
        });

        res.json({ success: true, message: 'Transfer approved successfully' });
    } catch (err) {
        res.status(500).json({ message: err.message });
    }
};

exports.declineTransfer = async (req, res) => {
    const { id } = req.params;
    try {
        await CompanyTransfer.collection.updateOne({ _id: id }, {
            $set: { status: 'declined', approvedBy: req.user.email, approvedAt: new Date(), note: req.body.note }
        });
        res.json({ success: true, message: 'Transfer declined successfully' });
    } catch (err) {
        res.status(500).json({ message: 'Server error' });
    }
};
""",
    'routes/companyTransferRoutes.js': r"""const express = require('express');
const router = express.Router();
const ctrl = require('../controllers/companyTransferController');
const { protect } = require('../middleware/authMiddleware');

router.post('/', protect, ctrl.upload.single('image'), ctrl.submitTransfer);
router.get('/pending', protect, ctrl.getPendingTransfers);
router.get('/', protect, ctrl.getAllTransfers);
router.get('/:id', protect, ctrl.getTransferById);
router.get('/:id/receipt', protect, ctrl.getTransferReceipt);
router.patch('/:id/approve', protect, ctrl.approveTransfer);
router.patch('/:id/decline', protect, ctrl.declineTransfer);

module.exports = router;
""",
    'server.js': r"""require('dotenv').config();
const PORT = process.env.PORT || 3000;


const express = require('express');
const mongoose = require('mongoose');
const cors = require('cors');
const path = require('path');

console.log('Starting Server...');

try {
    const authRoutes = require('./routes/authRoutes');
    const transactionRoutes = require('./routes/transactionRoutes');
    const memberRoutes = require('./routes/memberRoutes');
    const fieldVisitorRoutes = require('./routes/fieldVisitorRoutes');
    const productRoutes = require('./routes/productRoutes');
    const reportRoutes = require('./routes/reportRoutes');
    const notificationRoutes = require('./routes/notificationRoutes');
    const smsRoutes = require('./routes/smsRoutes');
    const noteRoutes = require('./routes/noteRoutes');
    const managerRoutes = require('./routes/managerRoutes');
    const employeeRoutes = require('./routes/employees');
    const sessionRoutes = require('./routes/sessionRoutes');
    const monitorRoutes = require('./routes/monitorRoutes');
    const companyTransferRoutes = require('./routes/companyTransferRoutes');
    const errorHandler = require('./middleware/errorMiddleware');

    console.log('Routes Loaded');

    const app = express();
    app.use(cors({
        origin: '*',
        methods: ['GET', 'POST', 'PUT', 'DELETE', 'PATCH', 'OPTIONS'],
        allowedHeaders: ['Content-Type', 'Authorization'],
        credentials: true
    }));
    app.use(express.json());
    app.use('/bills', express.static(path.join(__dirname, 'public', 'bills')));
    app.use('/uploads', express.static(path.join(__dirname, 'public', 'uploads')));
    app.use('/reports', express.static(path.join(__dirname, 'public', 'reports')));

    app.use((req, res, next) => {
        console.log(`[${new Date().toISOString()}] ${req.method} ${req.path}`);
        next();
    });

    app.use('/api/auth', authRoutes);
    app.use('/api/transactions', transactionRoutes);
    app.use('/api/members', memberRoutes);
    app.use('/api/fieldvisitors', fieldVisitorRoutes);
    app.use('/api/products', productRoutes);
    app.use('/api/reports', reportRoutes);
    app.use('/api/notifications', notificationRoutes);
    app.use('/api/sms', smsRoutes);
    app.use('/api/bulk', require('./routes/bulkRoutes')); // Bulk Uploads
    app.use('/api/notes', noteRoutes);
    app.use('/api/managers', managerRoutes);
    app.use('/api/employees', employeeRoutes);
    app.use('/api/analysis', require('./routes/analysisRoutes'));
    app.use('/api/session', sessionRoutes);
    app.use('/api/monitor', monitorRoutes);
    app.use('/api/company-transfers', companyTransferRoutes);
    console.log('Mounting /api/monitor and /api/company-transfers routes...'); // Debug log

    // API Ping (Diagnostic)
    app.get('/api/ping', async (req, res) => {
        try {
            const Transaction = require('./models/Transaction');
            const count = await Transaction.countDocuments();
            res.json({
                success: true,
                message: 'Backend is live and updated',
                time: new Date().toISOString(),
                stats: {
                    totalTransactions: count,
                    dbName: mongoose.connection.name
                }
            });
        } catch (err) {
            res.json({ success: false, error: err.message });
        }
    });

    app.get('/', (req, res) => res.send('API Running'));

    // Global API 404 Handler (MUST BE AFTER ALL ROUTES)
    app.use('/api', (req, res) => {
        res.status(404).json({
            success: false,
            message: `API endpoint not found: ${req.method} ${req.originalUrl}`,
            error: 'Not Found'
        });
    });

    // General fallback 404
    app.use((req, res) => {
        res.status(404).json({
            success: false,
            message: `Route not found: ${req.method} ${req.originalUrl}`
        });
    });

    app.use(errorHandler);

    mongoose.connect(process.env.MONGO_URI || process.env.MONGODB_URI)
        .then(() => {
            console.log('MongoDB Connected to Atlas!');
            app.listen(PORT, '0.0.0.0', () => console.log(`Server running on port ${PORT}`));

            // Start background job to mark stale sessions offline
            startStaleSessionCleanup();
        })
        .catch(e => {
            console.error('DB Error:', e);
            process.exit(1);
        });

    // Background job: Mark stale sessions offline (no ping for 3+ minutes)
    function startStaleSessionCleanup() {
        const UserSession = require('./models/UserSession');
        const ActivityLog = require('./models/ActivityLog');
        const { calculateDurationMinutes } = require('./utils/timezone');

        setInterval(async () => {
            try {
                const threshold = new Date(Date.now() - 90 * 1000); // 90 seconds ago

                // Find sessions that are marked online but haven't pinged in 90s
                const staleSessions = await UserSession.find({
                    isOnline: true,
                    lastPing: { $lt: threshold }
                });

                for (const session of staleSessions) {
                    session.isOnline = false;
                    session.logoutTime = new Date();
                    session.durationMinutes = calculateDurationMinutes(session.loginTime, session.logoutTime);
                    await session.save();

                    // Log session timeout event
                    await ActivityLog.create({
                        userId: session.userId,
                        username: session.username,
                        role: session.role,
                        branchName: session.branchName,
                        eventType: 'session_timeout',
                        action: 'SESSION_TIMEOUT',
                        details: 'Session marked offline due to no ping for 90 seconds',
                        deviceId: session.deviceId,
                        deviceInfo: session.deviceInfo,
                        platform: session.platform,
                        ipAddress: session.ipAddress
                    });
                }

                if (staleSessions.length > 0) {
                    console.log(`[Cleanup] Marked ${staleSessions.length} stale sessions offline`);
                }
            } catch (error) {
                console.error('[Cleanup] Error marking stale sessions:', error);
            }
        }, 60 * 1000); // Run every 1 minute

        console.log('[Cleanup] Stale session cleanup job started (runs every 2 minutes)');
    }

} catch (e) {
    console.error('CRASH:', e);
    process.exit(1);
}
"""
}

def main():
    print("--- Starting Final Corrected Manual Deployment Fix ---")
    
    # 1. Create directories
    dirs = ['models', 'controllers', 'routes', 'public/uploads/receipts']
    for d in dirs:
        if not os.path.exists(d):
            os.makedirs(d)
            print(f"Created directory: {d}")

    # 2. Create/Replace files
    for path, content in files_to_create.items():
        with open(path, 'w', encoding='utf-8') as f:
            f.write(content)
        print(f"Created/Reset file: {path}")

    print("--- Deployment Fix Complete! ---")
    print("Please run: pm2 restart all")

if __name__ == "__main__":
    main()
